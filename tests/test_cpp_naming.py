"""Naming for C++ files (checkers/naming.py, design 2.6, D8, P11-P13, P16, R8, R21-R24) and the three
generalizations for every language: the kPascalCase style, a style value of |-joined style names, and the helper
that renders a style value in messages (a, b or c).

C++ defaults: classes PascalCase; functions camelCase|snake_case; constants kPascalCase|UPPER_SNAKE_CASE|PascalCase;
macros UPPER_SNAKE_CASE; namespaces snake_case; file names unchecked. The macros and namespaces keys are C++-only.
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers.naming import NamingChecker, NamingStyle, STYLE_CHECKS, render_style
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.rule_ui import RuleUI
from _timing import fastest

CPP_DEFAULTS = {"classes": "PascalCase", "functions": "camelCase|snake_case",
                "constants": "kPascalCase|UPPER_SNAKE_CASE|PascalCase", "macros": "UPPER_SNAKE_CASE",
                "namespaces": "snake_case"}


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _naming(code, path="src/widget.cc", config=None):
    return [(v.line, v.severity, v.message, v.suggestion)
            for v in NamingChecker(config or {}, "cpp").check(code, path)]


def _messages(code, path="src/widget.cc", config=None):
    return [message for _, _, message, _ in _naming(code, path, config)]


# ---------- the generalizations (every language) ----------

@pytest.mark.parametrize("name,expected", [
    ("kMaxSize", True), ("kHTTPPort", True), ("kA", True), ("k", False), ("kmax", False), ("KMax", False),
    ("kMax_Size", False), ("maxSize", False),
])
def test_k_pascal_case(name, expected):
    assert STYLE_CHECKS["kPascalCase"](name) is expected


def test_a_style_value_may_join_style_names_with_a_bar():
    style = NamingStyle("camelCase|snake_case")
    assert style.match("parseUrl") and style.match("parse_url") and not style.match("ParseUrl")
    assert NamingStyle("kPascalCase|UPPER_SNAKE_CASE").match("MAX_SIZE")


@pytest.mark.parametrize("value,rendered", [
    ("snake_case", "snake_case"), ("camelCase|snake_case", "camelCase or snake_case"),
    ("kPascalCase|UPPER_SNAKE_CASE|PascalCase", "kPascalCase, UPPER_SNAKE_CASE or PascalCase"),
    (None, "None"),
])
def test_render_style(value, rendered):
    assert render_style(value) == rendered


@pytest.mark.parametrize("language,code,path", [
    ("python", "class bad_name:\n    pass\n", "pkg/mod.py"),
    ("go", "package p\n\ntype bad_name struct{}\n", "p/a.go"),
    ("rust", "struct bad_name;\n", "src/lib.rs"),
    ("swift", "struct bad_name {}\n", "Sources/A/a.swift"),
])
def test_the_rendering_reaches_every_language(language, code, path):
    """R24: a |-joined value is rendered in the suggestion of every language"""
    suggestions = [v.suggestion for v in NamingChecker({"classes": "PascalCase|MixedCaps"}, language).check(code, path)]
    assert "use PascalCase or MixedCaps naming" in suggestions


def test_rules_check_names_an_unknown_member_of_a_style_value(tmp_path):
    _write(tmp_path, {"CMakeLists.txt": "", "src/a.cc": "int f();\n",
                      ".headrace/rules.yaml": "naming:\n  functions: camelCase|snake_cas\n  macros: UPPER_SNAKE_CASE\n"
                                            "  namespaces: snake_case\n"})
    messages = [f["message"] for f in lint_rules(tmp_path) if f["level"] == "warning"]
    assert any("snake_cas" in message and "naming.functions" in message for message in messages)
    assert not any("macros" in message or "namespaces" in message for message in messages)


@pytest.mark.parametrize("value, expected", [
    ("bogus", []),
    ("camelCase|bogus", ["naming.functions: 'bogus' is not a known style and constrains nothing (known styles: "]),
    ("|", []),
    (" | ", []),
    ("camelCase|snake_case", []),
])
def test_rules_check_words_an_unknown_style_as_the_checker_treats_it(value, expected):
    """behaviour-A finding 7 and Addendum 9 (R3): an unknown member beside a known one constrains nothing (NamingStyle
    drops it). A value with no known style at all is the loader's to report since AZL-21 (brief cfg of 2026-11-23,
    item 8; tests/test_config_naming.py), and the default applies. Mutant: the old wording ("accepts no
    name")"""
    from headrace.cli_commands import _lint_naming_styles
    found = []
    _lint_naming_styles({"naming": {"functions": value}}, lambda level, text: found.append(text))
    assert [text[:len(prefix)] for text, prefix in zip(found, expected)] == expected and len(found) == len(expected)
    if value in ("bogus", "|", " | "):  # the checker given such a value directly: it constrains nothing
        assert NamingChecker({"functions": value}, "cpp").check("void Bad_Name();\n", "src/a.cc") == []


@pytest.mark.parametrize("value, rendered", [("camelCase|bogus", "camelCase"), ("bogus|camelCase|snake_case",
                                                                                 "camelCase or snake_case")])
def test_render_style_leaves_unknown_members_out(value, rendered):
    """behaviour-A finding 7: the suggestion names the styles that apply. Mutant: rendering every member gives
    'use camelCase or bogus naming'"""
    assert render_style(value) == rendered
    suggestions = [v.suggestion for v in NamingChecker({"functions": value}, "cpp").check("void Bad_Name();\n",
                                                                                          "src/a.cc")]
    assert suggestions == [f"use {rendered} naming for functions and methods"]


# ---------- defaults, rules, template ----------

def test_cpp_defaults():
    assert NamingChecker.has_rules("cpp")
    assert NamingChecker.default_naming("cpp") == CPP_DEFAULTS
    for language in ("python", "go", "swift", "csharp"):
        assert "macros" not in NamingChecker.default_naming(language)
        assert "namespaces" not in NamingChecker.default_naming(language)


def test_the_cpp_template():
    ui = RuleUI(".")
    templates = {template["name"]: template for template in ui.get_templates("language")}
    assert templates["cpp_standard"]["description"] == (
        "C++ standard - PascalCase types, camelCase or snake_case functions, kPascalCase, UPPER_SNAKE_CASE or "
        "PascalCase constants, UPPER_SNAKE_CASE macros")
    assert ui.get_template_config("cpp_standard")["naming"] == CPP_DEFAULTS


# ---------- violations ----------

def test_the_cpp_violations():
    code = ("#define bad_macro 1\nnamespace BadSpace {\nclass bad_type {};\nusing bad_alias = int;\n"
            "template <class T> concept bad_concept = true;\nvoid Bad_Function();\nconstexpr int bad_Const = 1;\n"
            "enum Mode { bad_Case };\n}\n")
    assert _naming(code) == [
        (1, "warning", "macro name 'bad_macro' does not follow the naming convention", "use UPPER_SNAKE_CASE naming for macros"),
        (2, "info", "namespace name 'BadSpace' does not follow the naming convention", "use snake_case naming for namespaces"),
        (3, "warning", "class name 'bad_type' does not follow the naming convention", "use PascalCase naming"),
        (4, "warning", "type name 'bad_alias' does not follow the naming convention", "use PascalCase naming"),
        (5, "warning", "type name 'bad_concept' does not follow the naming convention", "use PascalCase naming"),
        (6, "warning", "function name 'Bad_Function' does not follow the naming convention",
         "use camelCase or snake_case naming for functions and methods"),
        (7, "info", "constant name 'bad_Const' does not follow the naming convention",
         "use kPascalCase, UPPER_SNAKE_CASE or PascalCase naming for constants (constexpr and const at namespace and "
         "class scope) and enumerators"),
        (8, "info", "constant name 'bad_Case' does not follow the naming convention",
         "use kPascalCase, UPPER_SNAKE_CASE or PascalCase naming for constants (constexpr and const at namespace and "
         "class scope) and enumerators")]


def test_good_names_pass():
    code = ("#define MAX_SIZE 1\nnamespace app_core {\nclass Widget {};\nvoid parseUrl();\nvoid parse_url();\n"
            "constexpr int kMaxSize = 1;\nconst int MAX_COUNT = 2;\nenum class Color { kRed, Green, BLUE };\n}\n")
    assert _messages(code) == []


def test_exempt_kinds_and_entry_points():
    """P16, R8, P12: constructors, destructors, operators, conversions and tests bear no checkable name; the entry
    points; C linkage; override and final methods; the GoogleTest names; signals and slots"""
    code = ("class bad_Ctor { bad_Ctor(); ~bad_Ctor(); bool operator==(int); operator bool(); };\n"
            "int main() {}\nint wmain() {}\nint WinMain() {}\nint wWinMain() {}\nBOOL DllMain() {}\n"
            "extern \"C\" void C_Api() {}\nTEST(Suite, Bad_Name) {}\n"
            "struct D : B {\n  void Bad_Override() override;\n  void Bad_Final() final;\n  void SetUp() override;\n"
            "  void TearDown();\n  void SetUpTestSuite();\n  void TestBody();\n signals:\n  void Bad_Signal();\n"
            " public slots:\n  void Bad_Slot();\n};\n")
    assert _messages(code) == ["class name 'bad_Ctor' does not follow the naming convention"]


@pytest.mark.parametrize("code", [
    "struct F {\n  void TestBody();\n  void SetUpTestSuite();\n  void TearDownTestSuite();\n};\n",
    "class Q {\n signals:\n  void Bad_Signal();\n};\n",
    "class Q {\n public slots:\n  void Bad_Slot();\n};\n",
    "class Q {\n private slots:\n  void Bad_Slot();\n};\n",
])
def test_framework_names_signals_and_slots_are_exempt_in_main_code(code):
    """tdd finding 11: the GoogleTest names and the Qt signal and slot methods in a file that is no test code (the
    test above holds a TEST head, which exempts every function of its file). Mutant: dropping TestBody, or the
    signals/slots rule, reports the line"""
    assert _messages(code) == []


def test_functions_and_types_in_an_anonymous_namespace_are_checked():
    """Addendum 8 item 2: style rules do not depend on linkage; the anonymous namespace itself has no name"""
    code = "namespace {\nvoid AnonBad() {}\nclass anon_bad {};\nconstexpr int bad_k = 1;\nvoid good_one() {}\n}\n"
    assert _messages(code) == ["function name 'AnonBad' does not follow the naming convention",
                               "class name 'anon_bad' does not follow the naming convention",
                               "constant name 'bad_k' does not follow the naming convention"]


def test_a_virtual_base_method_is_reported_and_its_override_is_not():
    """R8: virtual alone is no override"""
    code = "struct B { virtual void Bad_Base(); };\nstruct D : B { void Bad_Base() override; };\n"
    assert _naming(code) == [(1, "warning", "function name 'Bad_Base' does not follow the naming convention",
                              "use camelCase or snake_case naming for functions and methods")]


def test_out_of_line_definitions_are_reported_once():
    """R23: the in-class declaration carries the name"""
    code = ("class W {\n  void Bad_Method();\n  static const int bad_Member;\n};\nvoid W::Bad_Method() {}\n"
            "const int W::bad_Member = 1;\n")
    assert _naming(code) == [
        (2, "warning", "function name 'Bad_Method' does not follow the naming convention",
         "use camelCase or snake_case naming for functions and methods"),
        (3, "info", "constant name 'bad_Member' does not follow the naming convention",
         "use kPascalCase, UPPER_SNAKE_CASE or PascalCase naming for constants (constexpr and const at namespace and "
         "class scope) and enumerators")]


def test_reserved_names_anonymous_namespaces_and_leading_underscores():
    code = ("namespace { void __Bad(); }\nclass _Reserved {};\n#define __MY_GUARD__ 1\nvoid _bad_Underscore();\n")
    assert _messages(code) == ["function name '_bad_Underscore' does not follow the naming convention"]


def test_functions_of_test_files_are_exempt_but_types_and_constants_are_checked():
    code = "void Bad_Helper() {}\nstruct bad_fixture {};\n"
    assert _messages(code, "tests/widget_test.cc") == ["class name 'bad_fixture' does not follow the naming convention"]
    assert _messages('#include <gtest/gtest.h>\n' + code, "src/checks.cc") == [
        "class name 'bad_fixture' does not follow the naming convention"]


def test_vendored_files_are_not_checked():
    assert _messages("void Bad_Name();\nclass bad_type {};\n", "third_party/lib/a.h") == []


def test_suppressions_and_naming_ignore():
    code = "void Bad_One(); // NOLINT\n// NOLINTNEXTLINE(readability-identifier-naming)\nvoid Bad_Two();\n" \
           "typedef unsigned long DWORD_PTR;\nclass DWORD {};\n"
    assert _messages(code, config={"ignore": ["DWORD*"]}) == []


def test_namespaces_are_reported_once_per_file():
    code = "namespace BadNs { void a(); }\nnamespace BadNs { void b(); }\nnamespace good::BadInner {}\n"
    assert _messages(code) == ["namespace name 'BadNs' does not follow the naming convention",
                               "namespace name 'BadInner' does not follow the naming convention"]


def test_sections_are_never_checked():
    assert _messages('TEST_CASE("x") { SECTION("Bad Section Name") {} }\n', "src/a.cc") == []


# ---------- the init inference (R21, R22, Addendum 3 item 5) ----------

def _rules(root):
    return ConfigManager(root, language="cpp").generate_rules()["naming"]


def test_inference_of_an_stl_style_project(tmp_path):
    files = {"CMakeLists.txt": ""}
    for i in range(10):
        files[f"src/m{i}.cc"] = (f"namespace fmt_lib {{\nclass basic_buffer{i} {{}};\nvoid format_to{i}();\n"
                                 f"constexpr int max_size{i} = 1;\n}}\n")
    root = _write(tmp_path, files)
    assert _rules(root) == dict(CPP_DEFAULTS, classes="snake_case", functions="snake_case", constants="snake_case",
                                namespaces="snake_case")


def test_inference_of_a_google_style_project_and_the_threshold(tmp_path):
    files = {"CMakeLists.txt": ""}
    for i in range(8):
        files[f"src/m{i}.cc"] = (f"namespace Stockfish {{\nclass Position{i} {{}};\nvoid doMove{i}();\n"
                                 f"constexpr int kMaxPly{i} = 1;\n}}\n")
    files["src/odd.cc"] = "void odd_one();\nvoid odd_two();\nconstexpr int MAX_A = 1;\nconstexpr int MAX_B = 2;\n"
    root = _write(tmp_path, files)
    # functions: 8 of 10 camelCase (80 %); constants: 8 of 10 kPascalCase; a capitalized one-word name (Stockfish,
    # PositionN) counts for PascalCase (Addendum 9, R3), so classes and namespaces are PascalCase
    assert _rules(root) == dict(CPP_DEFAULTS, functions="camelCase", constants="kPascalCase", classes="PascalCase",
                                namespaces="PascalCase")
    files["src/odd2.cc"] = "void odd_three();\n"
    assert _rules(_write(tmp_path / "below", files))["functions"] == CPP_DEFAULTS["functions"]  # 8 of 11


def test_names_without_a_case_feature_and_test_vendored_and_generated_files_do_not_count(tmp_path):
    files = {"CMakeLists.txt": "", "src/a.cc": "void run();\nvoid stop();\nclass Engine {};\n",
             "tests/a_test.cc": "void Bad_One();\nvoid Bad_Two();\n",
             "third_party/x/b.cc": "void bad_one();\nvoid bad_two();\n",
             "src/gen.pb.cc": "void bad_three();\nvoid bad_four();\n"}
    assert _rules(_write(tmp_path, files)) == CPP_DEFAULTS


def test_generate_rules_and_init_share_the_inference(tmp_path, monkeypatch, capsys):
    import yaml
    files = {"CMakeLists.txt": ""}
    for i in range(5):
        files[f"src/m{i}.cc"] = f"void format_to{i}();\n"
    root = _write(tmp_path, files)
    assert Headrace(str(root)).generate_rules()["naming"]["functions"] == "snake_case"
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "init"])
    cli.main()
    capsys.readouterr()
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert rules["naming"]["functions"] == "snake_case" and rules["naming"]["macros"] == "UPPER_SNAKE_CASE"


def test_a_style_the_rules_file_sets_is_kept(tmp_path):
    files = {"CMakeLists.txt": "", ".headrace/rules.yaml": "naming:\n  functions: PascalCase\n"}
    for i in range(5):
        files[f"src/m{i}.cc"] = f"void format_to{i}();\nclass my_type{i} {{}};\n"
    rules = _rules(_write(tmp_path, files))
    assert rules["functions"] == "PascalCase" and rules["classes"] == "snake_case"


def test_one_word_pascal_names_outweigh_one_snake_name(tmp_path):
    """behaviour-A finding 5: ten one-word PascalCase classes and one struct my_helper; a capitalized one-word name
    counts for PascalCase, so init keeps PascalCase and does not raise the finding count. Mutant: the old rule
    (one-word names count for no style) writes classes: snake_case"""
    files = {"CMakeLists.txt": ""}
    for name in ("Widget", "Button", "Label", "Window", "Dialog", "Slider", "Canvas", "Layout", "Theme", "Cursor"):
        files[f"src/{name.lower()}.cc"] = f"class {name} {{}};\n"
    files["src/helper.cc"] = "struct my_helper {};\n"
    root = _write(tmp_path, files)
    assert _rules(root)["classes"] == "PascalCase"


def test_the_catch2_namespace_shape_infers_pascal_case(tmp_path):
    """real-repos finding 1: many Catch and Detail segments and one mpl_ give PascalCase, not snake_case"""
    files = {"CMakeLists.txt": "", "src/mpl.cc": "namespace Catch {\nnamespace mpl_ {\n}\n}\n"}
    for i in range(12):
        files[f"src/m{i}.cc"] = "namespace Catch {\nnamespace Detail {\nvoid do_it();\n}\n}\n"
    assert _rules(_write(tmp_path, files))["namespaces"] == "PascalCase"


def test_lower_case_one_word_names_count_for_nothing(tmp_path):
    """A lower-case one-word name (run, stop) counts for no style, so five PascalCase names among six of them give
    PascalCase. Mutant: counting them (camelCase and snake_case accept them) breaks the 80 % share"""
    code = "".join(f"void {name}();\n" for name in ("run", "stop", "load", "save", "draw", "init")) + "".join(
        f"void DoThing{i}();\n" for i in range(5))
    assert _rules(_write(tmp_path, {"CMakeLists.txt": "", "src/a.cc": code}))["functions"] == "PascalCase"


@pytest.mark.parametrize("count, expected", [(4, CPP_DEFAULTS["functions"]), (5, "snake_case")])
def test_at_least_five_counted_names_are_needed(tmp_path, count, expected):
    """Addendum 9 (R3): fewer than five counted names keep the default. Mutant: a minimum of 1 writes snake_case
    from four names"""
    code = "".join(f"void do_thing{i}();\n" for i in range(count))
    assert _rules(_write(tmp_path, {"CMakeLists.txt": "", "src/a.cc": code}))["functions"] == expected


def test_a_rules_file_key_equal_to_the_default_is_kept(tmp_path):
    """behaviour-A finding 6: an explicit key in the rules file is never overwritten, also when it equals the
    default. Mutant: the old comparison with the default writes snake_case"""
    files = {"CMakeLists.txt": "", ".headrace/rules.yaml": "naming:\n  classes: PascalCase\n"}
    for i in range(6):
        files[f"src/m{i}.cc"] = f"class my_type{i} {{}};\nvoid do_it{i}();\n"
    rules = _rules(_write(tmp_path, files))
    assert rules["classes"] == "PascalCase" and rules["functions"] == "snake_case"


def test_the_inference_infers_nothing_for_other_languages(tmp_path):
    _write(tmp_path, {"pyproject.toml": "", "a.py": "def camelCase():\n    pass\n"})
    assert ConfigManager(tmp_path, language="python").generate_rules()["naming"] == \
        NamingChecker.default_naming("python")


def test_the_inference_is_linear(tmp_path):
    def best(n):
        root = tmp_path / f"p{n}"
        files = {"CMakeLists.txt": ""}
        for i in range(n):
            files[f"src/d{i % 50}/m{i}.cc"] = f"namespace a_b {{\nvoid do_it{i}();\nclass my_type{i} {{}};\n}}\n"
        _write(root, files)
        return fastest(_rules, root)
    small, large = best(250), best(1000)
    assert large < 8 * max(small, 0.1)


def test_a_macro_made_name_is_not_checked():
    """N2 (round 2): a function whose name a macro makes (MACRO(x)(...)) is recorded under the macro text, which is
    no checkable name. Mutant: the record checked as a function reports 'ABSL_INTERNAL_C_SYMBOL(AbslFoo)'"""
    code = ("void ABSL_INTERNAL_C_SYMBOL(AbslFoo)(int a) {}\nclass Widget {\n  M_NAME(get)() {}\n};\n"
            "void Bad_Name() {}\n")
    assert _messages(code) == ["function name 'Bad_Name' does not follow the naming convention"]


def test_a_macro_made_name_counts_for_no_style(tmp_path):
    """N2: the inference passes over macro-made names as the check does. Mutant: five MACRO(x) names make the
    functions UPPER_SNAKE_CASE-like evidence against camelCase"""
    files = {"CMakeLists.txt": ""}
    for i in range(5):
        files[f"src/m{i}.cc"] = (f"void doMove{i}();\nvoid MY_SYMBOL_A(x{i})(int a) {{}}\n"
                                 f"void MY_SYMBOL_B(y{i})(int a) {{}}\n")
    assert _rules(_write(tmp_path, files))["functions"] == "camelCase"
